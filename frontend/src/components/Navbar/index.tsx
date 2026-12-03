import { NavLink, Link } from "react-router-dom";
import { useNavigate } from "react-router-dom";
import { logout } from "../../services/auth";
import ThemeToggle from "../ThemeToggle";
import Brand from "../Brand";


interface NavbarProps {
    name: string;
    image: string;
    email: string;
}

const Navbar = ({ name, image, email }: NavbarProps) => {

    const navigate = useNavigate()
    var imageUrl = image ||
        `https://ui-avatars.com/api/?name=${encodeURIComponent(name || "User")}`

    function handleLogout() {
        logout()
        navigate("/", { replace: true })
    }

    if (!image) {
        let splited_name = name.split(" ")
        imageUrl += `${splited_name[0]}+${splited_name[1]}`
    }

    return (
        <aside className="navbar">
            <Link to="/home" className="navbar-brand" aria-label="Minha Vaga">
                <Brand />
            </Link>
            <div className="profile-card-row">
                <img className="profile-image" src={image ? image : imageUrl} alt="Profile" />
                <h2 className="profile-name">{name || 'Usuário'}</h2>
                <p className="profile-email">{email}</p>
            </div>
            <nav className="navbar-list" aria-label="Principal">
                <ul className="navbar-list-items">
                    <li>
                        <NavLink to="/home">
                            <svg xmlns="http://www.w3.org/2000/svg"
                                width="18" height="18" viewBox="0 0 24 24"
                                fill="none" stroke="currentColor" strokeWidth="2"
                                strokeLinecap="round" strokeLinejoin="round"
                                className="navbar-icon"
                                aria-hidden="true">
                                <path d="M3 3v16a2 2 0 0 0 2 2h16" />
                                <path d="M7 11h8" /><path d="M7 16h3" />
                                <path d="M7 6h12" />
                            </svg>
                            Dashboard
                        </NavLink>
                    </li>
                    <li>
                        <NavLink to="/suggestions">
                            <svg xmlns="http://www.w3.org/2000/svg"
                                width="18" height="18" viewBox="0 0 24 24"
                                fill="none" stroke="currentColor" strokeWidth="2"
                                strokeLinecap="round" strokeLinejoin="round"
                                className="navbar-icon"
                                aria-hidden="true">
                                <rect width="20" height="16" x="2" y="4" rx="2" />
                                <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
                            </svg>
                            Sugestões
                        </NavLink>
                    </li>
                    <li>
                        <NavLink to="/applications">
                            <svg xmlns="http://www.w3.org/2000/svg"
                                width="18" height="18" viewBox="0 0 24 24"
                                fill="none" stroke="currentColor" strokeWidth="2"
                                strokeLinecap="round" strokeLinejoin="round"
                                className="navbar-icon"
                                aria-hidden="true">
                                <path d="M8 2v4" /><path d="M12 2v4" /><path d="M16 2v4" /><rect width="16" height="18" x="4" y="4" rx="2" /><path d="M8 10h6" /><path d="M8 14h8" /><path d="M8 18h5" />
                            </svg>
                            Candidaturas
                        </NavLink>
                    </li>
                    <li className="navbar-theme">
                        <ThemeToggle />
                    </li>
                    <li className="navbar-logout">
                        <button className="logout-button" onClick={handleLogout}>
                            Sair
                        </button>
                    </li>
                </ul>
            </nav>
        </aside>
    );
}

export default Navbar;